/***************************************************************************
 *   Copyright (c) 2026                                                    *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef TechDraw_DrawViewOrdinateDimension_h_
#define TechDraw_DrawViewOrdinateDimension_h_

#include <Base/Vector3D.h>
#include <App/PropertyLinks.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

#include "DrawViewDimension.h"

namespace TechDraw
{

class TechDrawExport DrawViewOrdinateDimension : public DrawViewDimension
{
    PROPERTY_HEADER_WITH_OVERRIDE(TechDraw::DrawViewOrdinateDimension);

public:
    DrawViewOrdinateDimension();
    ~DrawViewOrdinateDimension() override = default;

    App::PropertyLinkSub OriginReference;
    App::PropertyLinkSub TargetReference;
    App::PropertyEnumeration Axis;
    App::PropertyFloat BaselineOffset;
    App::PropertyFloat StackSpacing;
    App::PropertyInteger StackIndex;
    App::PropertyBool ShowEndpointGlyph;
    App::PropertyBool HighlightOriginGlyph;

    short mustExecute() const override;
    App::DocumentObjectExecReturn* execute() override;
    static double baselineFromOriginOffset(int axis,
                                           const Base::Vector3d& origin,
                                           double offset);
    static double offsetFromOriginToBaseline(int axis,
                                             const Base::Vector3d& origin,
                                             double baseline);

    RefType getRefType() const override
    {
        return RefType::twoVertex;
    }

    const char* getViewProviderName() const override
    {
        return "TechDrawGui::ViewProviderDimension";
    }

protected:
    void onChanged(const App::Property* prop) override;
    void syncReferencesFromProperties();
};

}  // namespace TechDraw

#endif
